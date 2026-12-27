"""O que dá para fazer no chat privado: abrir, enviar, ler e resolver.

Cada ação grava no banco primeiro e só depois avisa os aparelhos conectados.
Se o aviso falhar, a mensagem já está salva e aparece ao abrir a tela.
"""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Count, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Left

from contas.models import Aluno
from mentoria.models import Conversa, MensagemPrivada
from mentoria.schemas import MensagemSaida

MENSAGENS_POR_PAGINA = 30
TAMANHO_DA_PREVIA = 100
GRUPO_DAS_INSTRUTORAS = "instrutoras"


def grupo_do_aluno(aluno_id: int) -> str:
    return f"aluno.{aluno_id}"


# Consultas


def conversa_do_aluno(aluno: Aluno) -> Conversa:
    """Uma por aluno, criada no primeiro acesso."""
    conversa, _ = Conversa.objects.get_or_create(aluno=aluno)
    return conversa


def conversas_com_mensagens() -> QuerySet[Conversa]:
    """Lista da instrutora, com o começo da última mensagem e quantas faltam ler."""
    ultima = MensagemPrivada.objects.filter(conversa=OuterRef("pk")).order_by("-pk")
    return (
        Conversa.objects.filter(ultima_mensagem__isnull=False)
        .select_related("aluno")
        .annotate(
            previa=Left(Subquery(ultima.values("texto")[:1]), TAMANHO_DA_PREVIA),
            nao_lidas=Count(
                "mensagens", filter=Q(mensagens__lida=False, mensagens__autor=F("aluno"))
            ),
        )
        .order_by("-ultima_mensagem", "-pk")
    )


def pagina_de_mensagens(conversa: Conversa, antes_de: int | None = None) -> dict:
    """As mais recentes (ou as anteriores a `antes_de`), da mais antiga para a mais nova."""
    mensagens = conversa.mensagens.select_related("conversa").order_by("-pk")
    if antes_de is not None:
        mensagens = mensagens.filter(pk__lt=antes_de)
    # Pede uma a mais só para saber se existe outra página.
    encontradas = list(mensagens[: MENSAGENS_POR_PAGINA + 1])
    return {
        "aluno": conversa.aluno.nome,
        "status": conversa.status,
        "mensagens": encontradas[:MENSAGENS_POR_PAGINA][::-1],
        "tem_mais": len(encontradas) > MENSAGENS_POR_PAGINA,
    }


def recebidas_nao_lidas(conversa: Conversa, leitor: Aluno) -> QuerySet[MensagemPrivada]:
    """As que o outro lado escreveu e `leitor` ainda não viu."""
    nao_lidas = conversa.mensagens.filter(lida=False)
    if leitor.pk == conversa.aluno_id:
        return nao_lidas.exclude(autor=conversa.aluno_id)
    return nao_lidas.filter(autor=conversa.aluno_id)


# Ações


@transaction.atomic
def enviar_mensagem(conversa: Conversa, autor: Aluno, texto: str) -> MensagemPrivada:
    mensagem = MensagemPrivada.objects.create(conversa=conversa, autor=autor, texto=texto)
    conversa.ultima_mensagem = mensagem.criada_em
    if autor.pk == conversa.aluno_id:
        conversa.status = Conversa.Status.ABERTA  # dúvida nova reabre a conversa
    conversa.save(update_fields=["ultima_mensagem", "status"])

    saida = MensagemSaida.from_orm(mensagem).model_dump(mode="json")
    _avisar(conversa, {"tipo": "mensagem", "mensagem": saida})
    return mensagem


@transaction.atomic
def marcar_como_lida(conversa: Conversa, leitor: Aluno) -> None:
    if recebidas_nao_lidas(conversa, leitor).update(lida=True):
        # `da_instrutora`: de quem são as mensagens que acabaram de ser lidas.
        _avisar(conversa, {"tipo": "lida", "da_instrutora": leitor.pk == conversa.aluno_id})


def resolver(conversa: Conversa) -> None:
    conversa.status = Conversa.Status.RESOLVIDA
    conversa.save(update_fields=["status"])


# Tempo real


def _avisar(conversa: Conversa, aviso: dict) -> None:
    """Avisa o aluno e as instrutoras, depois que o banco confirmar.

    `robust=True`: se o Redis estiver fora do ar, o Django registra o erro e
    segue. A mensagem já foi salva, então quem enviou não pode ver uma falha.
    """
    evento = {"type": "avisar", "aviso": {**aviso, "conversa_id": conversa.pk}}

    def entregar():
        canais = get_channel_layer()
        for grupo in (grupo_do_aluno(conversa.aluno_id), GRUPO_DAS_INSTRUTORAS):
            async_to_sync(canais.group_send)(grupo, evento)

    transaction.on_commit(entregar, robust=True)
