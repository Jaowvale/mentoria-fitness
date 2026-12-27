from pathlib import Path

from django import forms
from django.contrib import admin, messages
from django.db.models import Count

from conteudo import salas, servicos
from conteudo.bunny import ErroBunny
from conteudo.models import (
    Exercicio,
    Inscricao,
    ItemTreino,
    Mensagem,
    Mentoria,
    Sala,
    Treino,
    Video,
)


@admin.register(Sala)
class SalaAdmin(admin.ModelAdmin):
    list_display = ("nome", "nivel_minimo")


@admin.register(Mensagem)
class MensagemAdmin(admin.ModelAdmin):
    list_display = ("sala", "aluno", "texto", "fixada", "criada_em")
    list_filter = ("sala", "fixada")
    list_editable = ("fixada",)
    search_fields = ("texto", "aluno__nome")
    fields = ("sala", "texto", "fixada")

    def get_readonly_fields(self, request, obj=None):
        """Mensagem publicada não muda: dá para fixar ou apagar, não reescrever."""
        return ("sala", "aluno", "texto", "criada_em") if obj else ()

    def get_fields(self, request, obj=None):
        return ("sala", "aluno", "texto", "criada_em", "fixada") if obj else self.fields

    def save_model(self, request, obj, form, change):
        """Mensagem nova sai sempre em nome de quem está no painel, e chega na hora."""
        if not change:
            obj.aluno = request.user
        super().save_model(request, obj, form, change)
        if not change:
            salas.avisar_a_turma(obj)


class VideoInline(admin.TabularInline):
    """Só mostra os vídeos do exercício. Para enviar um novo, use a tela Vídeos."""

    model = Video
    verbose_name_plural = "vídeos (para enviar um novo, use o menu Vídeos → Adicionar)"
    extra = 0
    fields = ("titulo", "status", "duracao")
    readonly_fields = fields
    show_change_link = True
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Exercicio)
class ExercicioAdmin(admin.ModelAdmin):
    list_display = ("nome", "grupo_muscular", "nivel")
    list_filter = ("grupo_muscular", "nivel")
    search_fields = ("nome",)
    inlines = [VideoInline]


EXTENSOES_DE_VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
TAMANHO_MAXIMO_MB = 2048


class VideoForm(forms.ModelForm):
    """Formulário do painel com um campo extra: o arquivo, que vai direto ao Bunny.

    O arquivo não fica no nosso servidor. Ao salvar, o vídeo é criado no Bunny,
    os bytes são enviados e só o ID volta para o banco.
    """

    arquivo = forms.FileField(
        label="Arquivo do vídeo",
        required=False,
        help_text="MP4, MOV, M4V, WEBM ou MKV. Depois de enviar, o Bunny leva alguns minutos "
        "para converter; a situação muda para Pronto sozinha.",
    )

    class Meta:
        model = Video
        fields = ("exercicio", "titulo", "erros_comuns")

    def clean_arquivo(self):
        arquivo = self.cleaned_data.get("arquivo")
        if arquivo is None:
            if self.instance.pk is None:
                raise forms.ValidationError("Escolha o arquivo do vídeo.")
            return None  # edição sem trocar o vídeo
        extensao = Path(arquivo.name).suffix.lower()
        tipo = getattr(arquivo, "content_type", "") or ""
        if extensao not in EXTENSOES_DE_VIDEO or not tipo.startswith("video/"):
            raise forms.ValidationError("Envie um arquivo de vídeo (MP4, MOV, M4V, WEBM ou MKV).")
        if arquivo.size > TAMANHO_MAXIMO_MB * 1024 * 1024:
            raise forms.ValidationError(f"O vídeo passa de {TAMANHO_MAXIMO_MB} MB.")
        return arquivo

    def clean(self):
        dados = super().clean()
        arquivo = dados.get("arquivo")
        if arquivo is None or self.errors:
            return dados  # só fala com o Bunny se o resto do formulário estiver certo
        try:
            self.instance.bunny_video_id = servicos.enviar_video(dados["titulo"], arquivo)
        except ErroBunny as erro:
            raise forms.ValidationError(
                f"Não foi possível enviar o vídeo ao Bunny: {erro} Tente de novo."
            ) from erro
        self.instance.status = Video.Status.PROCESSANDO
        return dados


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    form = VideoForm
    list_display = ("titulo", "exercicio", "status", "duracao")
    list_filter = ("status",)
    search_fields = ("titulo", "exercicio__nome")
    readonly_fields = ("status", "duracao", "proporcao", "bunny_video_id")
    actions = ["atualizar_situacao"]

    @admin.action(description="Atualizar a situação no Bunny")
    def atualizar_situacao(self, request, queryset):
        """Útil se o aviso do Bunny não chegar (ex.: no PC, sem túnel)."""
        for video in queryset:
            try:
                servicos.atualizar_do_bunny(video)
            except ErroBunny as erro:
                self.message_user(request, f"{video}: {erro}", level=messages.ERROR)
                return
        self.message_user(request, "Situação atualizada.")


class ItemTreinoInline(admin.TabularInline):
    model = ItemTreino
    extra = 1
    autocomplete_fields = ("exercicio",)


@admin.register(Treino)
class TreinoAdmin(admin.ModelAdmin):
    list_display = ("nome", "objetivo", "aluno")
    search_fields = ("nome", "aluno__nome")
    autocomplete_fields = ("aluno",)
    inlines = [ItemTreinoInline]


class InscricaoInline(admin.TabularInline):
    model = Inscricao
    extra = 0
    autocomplete_fields = ("aluno",)


@admin.register(Mentoria)
class MentoriaAdmin(admin.ModelAdmin):
    list_display = ("titulo", "inicio", "duracao_minutos", "inscritos")
    search_fields = ("titulo",)
    date_hierarchy = "inicio"
    inlines = [InscricaoInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(total_de_inscritos=Count("inscricoes"))

    @admin.display(description="inscritos", ordering="total_de_inscritos")
    def inscritos(self, mentoria) -> int:
        return mentoria.total_de_inscritos
