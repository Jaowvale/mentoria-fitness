from django.contrib import admin

from cobranca.models import Assinatura, Pagamento, Plano


@admin.register(Plano)
class PlanoAdmin(admin.ModelAdmin):
    list_display = ("nome", "nivel", "preco_mensal")


class PagamentoInline(admin.TabularInline):
    model = Pagamento
    extra = 0
    readonly_fields = ("valor", "status", "data", "asaas_id")
    can_delete = False


# Status e IDs do Asaas ficam só para leitura: quem muda são os webhooks.
CAMPOS_DO_ASAAS = ("status", "asaas_id", "proximo_vencimento")


@admin.register(Assinatura)
class AssinaturaAdmin(admin.ModelAdmin):
    list_display = ("aluno", "plano", "status", "proximo_vencimento")
    list_filter = ("status", "plano")
    search_fields = ("aluno__nome", "aluno__email", "asaas_id")
    readonly_fields = (*CAMPOS_DO_ASAAS, "criada_em")
    autocomplete_fields = ("aluno",)
    inlines = [PagamentoInline]


@admin.register(Pagamento)
class PagamentoAdmin(admin.ModelAdmin):
    list_display = ("assinatura", "valor", "status", "data")
    list_filter = ("status",)
    search_fields = ("assinatura__aluno__nome", "asaas_id")
    readonly_fields = ("assinatura", "valor", "status", "data", "asaas_id")
