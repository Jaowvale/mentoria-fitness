from django.contrib import admin

from mentoria.models import Conversa, MensagemPrivada


class MensagemPrivadaInline(admin.TabularInline):
    model = MensagemPrivada
    extra = 0
    readonly_fields = ("autor", "texto", "anexo", "lida", "criada_em")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Conversa)
class ConversaAdmin(admin.ModelAdmin):
    """No MVP a instrutora responde pelo app; aqui ela consulta o histórico."""

    list_display = ("aluno", "status", "ultima_mensagem")
    list_filter = ("status",)
    search_fields = ("aluno__nome", "aluno__email")
    autocomplete_fields = ("aluno",)
    inlines = [MensagemPrivadaInline]
