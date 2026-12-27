"""Formatos do JSON das rotas de conteúdo.

O `bunny_video_id` não aparece em nenhum: o app só conhece o nosso id do vídeo.
"""

from ninja import Schema


class LinkDoVideo(Schema):
    url: str
    expira_em_segundos: int


class Mensagem(Schema):
    detail: str


# Biblioteca


class Opcao(Schema):
    """Uma opção de filtro: `valor` vai na URL, `nome` aparece na tela."""

    valor: str
    nome: str


class Filtros(Schema):
    grupos: list[Opcao]
    niveis: list[Opcao]


class ExercicioBase(Schema):
    id: int
    nome: str
    grupo_muscular: str
    nivel: str

    @staticmethod
    def resolve_grupo_muscular(exercicio) -> str:
        return exercicio.get_grupo_muscular_display()

    @staticmethod
    def resolve_nivel(exercicio) -> str:
        return exercicio.get_nivel_display()


class ExercicioNaLista(ExercicioBase):
    duracao: int


class VideoDoExercicio(Schema):
    id: int
    titulo: str
    duracao: int
    erros_comuns: str
    proporcao: float


class ExercicioComVideos(ExercicioBase):
    videos: list[VideoDoExercicio]

    @staticmethod
    def resolve_videos(exercicio) -> list:
        return exercicio.videos_prontos


# Meus treinos


class TreinoNaLista(Schema):
    id: int
    nome: str
    objetivo: str
    personalizado: bool
    total_exercicios: int

    @staticmethod
    def resolve_personalizado(treino) -> bool:
        return treino.aluno_id is not None


class ItemDaFicha(Schema):
    exercicio_id: int
    exercicio: str
    series: int
    repeticoes: str
    descanso: int
    tem_video: bool

    @staticmethod
    def resolve_exercicio(item) -> str:
        return item.exercicio.nome


class TreinoComItens(TreinoNaLista):
    itens: list[ItemDaFicha]

    @staticmethod
    def resolve_itens(treino) -> list:
        return list(treino.itens.all())
