"""O que dá para fazer no chat privado: abrir, enviar, ler e resolver.

Cada ação grava no banco primeiro e só depois avisa os aparelhos conectados.
Se o aviso falhar, a mensagem já está salva e aparece ao abrir a tela.
"""

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Left

from config.avisos import avisar_ao_confirmar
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


def enviar_mensagem(
    conversa: Conversa, autor: Aluno, texto: str, foto: ContentFile | None = None
) -> MensagemPrivada:
    """`foto` já vem pronta de `fotos.preparar`."""
    mensagem = MensagemPrivada(conversa=conversa, autor=autor, texto=texto, anexo=foto or "")
    try:
        _gravar_e_avisar(mensagem)
    except Exception:
        # O banco desfaz a mensagem, mas não o arquivo: sem isto, a foto ficaria
        # no disco sem dono, e nem apagar a conta a encontraria.
        if mensagem.anexo:
            mensagem.anexo.storage.delete(mensagem.anexo.name)
        raise
    return mensagem


@transaction.atomic
def _gravar_e_avisar(mensagem: MensagemPrivada) -> None:
    mensagem.save()
    conversa = mensagem.conversa
    conversa.ultima_mensagem = mensagem.criada_em
    if mensagem.autor_id == conversa.aluno_id:
        conversa.status = Conversa.Status.ABERTA  # dúvida nova reabre a conversa
    conversa.save(update_fields=["ultima_mensagem", "status"])

    saida = MensagemSaida.from_orm(mensagem).model_dump(mode="json")
    _avisar(conversa, {"tipo": "mensagem", "mensagem": saida})


@transaction.atomic
def marcar_como_lida(conversa: Conversa, leitor: Aluno) -> None:
    if recebidas_nao_lidas(conversa, leitor).update(lida=True):
        # `da_instrutora`: de quem são as mensagens que acabaram de ser lidas.
        _avisar(conversa, {"tipo": "lida", "da_instrutora": leitor.pk == conversa.aluno_id})


def resolver(conversa: Conversa) -> None:
    conversa.status = Conversa.Status.RESOLVIDA
    conversa.save(update_fields=["status"])


def _avisar(conversa: Conversa, aviso: dict) -> None:
    """Avisa o aluno e as instrutoras. Quem não puder mais ler é barrado na entrega."""
    avisar_ao_confirmar(
        [grupo_do_aluno(conversa.aluno_id), GRUPO_DAS_INSTRUTORAS],
        {"type": "avisar", "aviso": {**aviso, "conversa_id": conversa.pk}},
    )
