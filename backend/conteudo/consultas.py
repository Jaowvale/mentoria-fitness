"""Consultas da Biblioteca e de Meus treinos.

Separadas das rotas para ficar num lugar só a regra "o que o aluno enxerga":
vídeo pronto e ficha dele mesmo (ou treino modelo).
"""

from django.db.models import Count, Exists, F, Max, OuterRef, Prefetch, Q, QuerySet

from conteudo.models import Exercicio, GrupoMuscular, ItemTreino, Treino, Video


def _videos_prontos() -> QuerySet[Video]:
    return Video.objects.filter(status=Video.Status.PRONTO).order_by("pk")


def exercicios_da_biblioteca() -> QuerySet[Exercicio]:
    """Só exercícios com pelo menos um vídeo pronto para tocar."""
    return Exercicio.objects.filter(
        Exists(_videos_prontos().filter(exercicio=OuterRef("pk")))
    ).order_by("nome")


def buscar_exercicios(busca: str = "", grupo: str | None = None, nivel: str | None = None):
    """Lista da biblioteca. `unaccent` faz "triceps" achar "Tríceps"."""
    exercicios = exercicios_da_biblioteca().annotate(
        duracao=Max("videos__duracao", filter=Q(videos__status=Video.Status.PRONTO))
    )
    if busca.strip():
        exercicios = exercicios.filter(nome__unaccent__icontains=busca.strip())
    if grupo:
        exercicios = exercicios.filter(grupo_muscular=grupo)
    if nivel:
        exercicios = exercicios.filter(nivel=nivel)
    return exercicios


def grupos_com_video() -> list[GrupoMuscular]:
    """Grupos que têm o que mostrar, na ordem da lista (não faz sentido filtrar o vazio)."""
    usados = set(
        exercicios_da_biblioteca().order_by().values_list("grupo_muscular", flat=True).distinct()
    )
    return [grupo for grupo in GrupoMuscular if grupo.value in usados]


def exercicio_com_videos(exercicio_id: int) -> Exercicio | None:
    prontos = Prefetch("videos", queryset=_videos_prontos(), to_attr="videos_prontos")
    return Exercicio.objects.filter(pk=exercicio_id).prefetch_related(prontos).first()


def treinos_do_aluno(aluno) -> QuerySet[Treino]:
    """Fichas do próprio aluno primeiro, depois os treinos modelo. Nunca as de outros."""
    return (
        Treino.objects.filter(Q(aluno=aluno) | Q(aluno__isnull=True))
        .annotate(total_exercicios=Count("itens"))
        .order_by(F("aluno").asc(nulls_last=True), "nome", "pk")
    )


def treino_com_itens(aluno, treino_id: int) -> Treino | None:
    """A ficha com os itens em ordem, ou None se não existe ou é de outra pessoa."""
    itens = (
        ItemTreino.objects.select_related("exercicio")
        .annotate(tem_video=Exists(_videos_prontos().filter(exercicio=OuterRef("exercicio"))))
        .order_by("ordem", "pk")
    )
    return (
        treinos_do_aluno(aluno)
        .filter(pk=treino_id)
        .prefetch_related(Prefetch("itens", queryset=itens))
        .first()
    )
