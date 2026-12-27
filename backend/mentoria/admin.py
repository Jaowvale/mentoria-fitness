from django.contrib import admin

from mentoria.models import CheckIn, Conversa, MensagemPrivada


class MensagemPrivadaInline(admin.TabularInline):
    model = MensagemPrivada
    extra = 0
    fields = ("autor", "texto", "foto", "lida", "criada_em")
    readonly_fields = fields
    can_delete = False

    @admin.display(description="foto")
    def foto(self, mensagem):
        """Sem link: a foto só abre pelo app, que confere quem está pedindo."""
        return "📷 veja no app" if mensagem.anexo else "-"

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


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    """Só consulta: as respostas são do aluno. Excluir fica liberado porque, sem
    isso, o painel também não deixaria apagar a conta de quem já respondeu."""

    list_display = ("aluno", "semana", "treinos_feitos", "disposicao", "dor")
    list_filter = ("semana",)
    list_select_related = ("aluno",)
    search_fields = ("aluno__nome", "aluno__email")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
