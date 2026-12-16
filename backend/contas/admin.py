from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from contas.models import Aluno


class AlunoCriacaoForm(UserCreationForm):
    class Meta:
        model = Aluno
        fields = ("email", "nome", "telefone")


class AlunoEdicaoForm(UserChangeForm):
    class Meta:
        model = Aluno
        fields = "__all__"


@admin.register(Aluno)
class AlunoAdmin(UserAdmin):
    """Tela de alunos no painel. Adapta o admin padrão do Django para login por e-mail."""

    add_form = AlunoCriacaoForm
    form = AlunoEdicaoForm

    list_display = ("nome", "email", "telefone", "is_active", "is_staff", "criado_em")
    list_filter = ("is_active", "is_staff")
    search_fields = ("nome", "email", "telefone")
    ordering = ("nome",)
    readonly_fields = ("criado_em", "last_login", "aceitou_termos_em", "asaas_cliente_id")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dados pessoais", {"fields": ("nome", "telefone")}),
        ("LGPD", {"fields": ("aceitou_termos_em",)}),
        ("Pagamento", {"fields": ("asaas_cliente_id",)}),
        (
            "Permissões",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Datas", {"fields": ("last_login", "criado_em")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "nome", "telefone", "password1", "password2"),
            },
        ),
    )
