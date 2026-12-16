from django.contrib import admin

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


class VideoInline(admin.StackedInline):
    model = Video
    extra = 0


@admin.register(Exercicio)
class ExercicioAdmin(admin.ModelAdmin):
    list_display = ("nome", "grupo_muscular", "nivel")
    list_filter = ("grupo_muscular", "nivel")
    search_fields = ("nome",)
    inlines = [VideoInline]


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ("titulo", "exercicio", "duracao")
    search_fields = ("titulo", "exercicio__nome")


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
    list_display = ("titulo", "inicio", "link_ou_sala")
    inlines = [InscricaoInline]
