from django.contrib import admin, messages
from django.contrib.admin import ActionLocation
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.urls import reverse

from cobranca.asaas import ErroAsaas
from cobranca.models import Assinatura, Pagamento
from cobranca.servicos import encerrar_cobranca
from contas.limites import LIMITE_DE_LOGIN, LimitePorEndereco
from contas.models import Aluno
from contas.tentativas import MUITAS_TENTATIVAS, SENHA

ALUNO_NAO_APAGADO = (
    "O aluno não foi apagado: o Asaas não confirmou o cancelamento da cobrança. "
    "Tente de novo em alguns minutos."
)
ALUNO_NAO_DESATIVADO = (
    "Nada foi salvo: para desativar o aluno, a cobrança precisa ser cancelada, e o Asaas "
    "não confirmou. Tente de novo em alguns minutos."
)


class EntradaNoPainelForm(AdminAuthenticationForm):
    """Login do painel com os mesmos limites de tentativas do app."""

    def clean(self):
        email = self.cleaned_data.get("username")
        if email and self.cleaned_data.get("password"):
            endereco_ok = LimitePorEndereco(LIMITE_DE_LOGIN, "login").allow_request(self.request)
            if not endereco_ok or not SENHA.pode(email):
                raise ValidationError(MUITAS_TENTATIVAS, code="muitas_tentativas")
        dados = super().clean()  # confere a senha; se estiver errada, para aqui
        if self.get_user() is not None:
            SENHA.esquecer(email)
        return dados


class AlunoCriacaoForm(UserCreationForm):
    class Meta:
        model = Aluno
        fields = ("email", "nome", "telefone")


class AlunoEdicaoForm(UserChangeForm):
    class Meta:
        model = Aluno
        fields = "__all__"
        help_texts = {
            "is_active": "Desmarcar impede a pessoa de entrar e cancela a assinatura no Asaas. "
            "Se ela voltar, precisa assinar de novo."
        }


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

    def save_model(self, request, obj, form, change):
        """Desativado não entra no app; então também não pode continuar pagando."""
        if change and "is_active" in form.changed_data and not obj.is_active:
            encerrar_cobranca(obj)
        super().save_model(request, obj, form, change)

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ErroAsaas:
            return self._explicar_falha(request, object_id, ALUNO_NAO_DESATIVADO)

    def delete_model(self, request, obj):
        """Primeiro encerra a cobrança; só depois apaga."""
        encerrar_cobranca(obj)
        super().delete_model(request, obj)

    def delete_view(self, request, object_id, extra_context=None):
        """Se o Asaas falhar, nada é apagado e o painel explica o motivo.

        O erro é tratado aqui fora, e não no delete_model, para o Django desfazer
        também a linha "apagou o aluno" do histórico.
        """
        try:
            return super().delete_view(request, object_id, extra_context)
        except ErroAsaas:
            return self._explicar_falha(request, object_id, ALUNO_NAO_APAGADO)

    def _explicar_falha(self, request, object_id, mensagem: str) -> HttpResponseRedirect:
        self.message_user(request, mensagem, messages.ERROR)
        return HttpResponseRedirect(reverse("admin:contas_aluno_change", args=[object_id]))

    def get_actions(self, request, action_location=ActionLocation.CHANGE_LIST):
        """Sem "apagar vários": um por vez deixa claro de quem a cobrança não foi cancelada."""
        acoes = super().get_actions(request, action_location)
        return {nome: acao for nome, acao in acoes.items() if nome != "delete_selected"}

    def get_deleted_objects(self, objs, request):
        """Assinatura e pagamento não podem ser apagados sozinhos, mas saem junto com o aluno."""
        objetos, contagem, sem_permissao, protegidos = super().get_deleted_objects(objs, request)
        saem_junto = {Assinatura._meta.verbose_name, Pagamento._meta.verbose_name}
        return objetos, contagem, sem_permissao - saem_junto, protegidos
