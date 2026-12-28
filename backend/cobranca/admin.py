from django.contrib import admin

from cobranca.models import Assinatura, EventoWebhook, Pagamento, Plano


class SoConsulta(admin.ModelAdmin):
    """Registros que vêm do Asaas: o painel mostra, mas não cria, altera nem apaga.

    Trocar o plano aqui, por exemplo, liberaria o Premium com o Asaas ainda cobrando
    o Básico. Quem muda estes dados são os webhooks (webhooks.py).
    """

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Plano)
class PlanoAdmin(admin.ModelAdmin):
    list_display = ("nome", "nivel", "preco_mensal")


class PagamentoInline(admin.TabularInline):
    model = Pagamento
    extra = 0
    readonly_fields = ("valor", "status", "data", "asaas_id")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Assinatura)
class AssinaturaAdmin(SoConsulta):
    list_display = ("aluno", "plano", "status", "proximo_vencimento")
    list_filter = ("status", "plano")
    search_fields = ("aluno__nome", "aluno__email", "asaas_id")
    readonly_fields = ("criada_em",)
    inlines = [PagamentoInline]


@admin.register(EventoWebhook)
class EventoWebhookAdmin(SoConsulta):
    """Histórico dos avisos do Asaas, só para consulta."""

    list_display = ("tipo", "evento_id", "recebido_em")
    list_filter = ("tipo",)
    search_fields = ("evento_id",)


@admin.register(Pagamento)
class PagamentoAdmin(SoConsulta):
    list_display = ("assinatura", "valor", "status", "data")
    list_filter = ("status",)
    search_fields = ("assinatura__aluno__nome", "asaas_id")
