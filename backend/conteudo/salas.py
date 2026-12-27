"""O que dá para fazer nas salas de grupo: listar, ler, enviar e ver os avisos fixados.

Quem decide se a pessoa entra numa sala é `pessoa.pode_acessar(sala)`, sempre.
"""

from django.db import transaction
from django.db.models import QuerySet

from config.avisos import avisar_ao_confirmar
from contas.models import Aluno
from conteudo.models import Mensagem, Sala
from conteudo.schemas_salas import MensagemDaSala

MENSAGENS_POR_PAGINA = 30
TAMANHO_DA_PREVIA = 100
MAXIMO_DE_FIXADAS = 3

# Um grupo só para todas as salas: na entrega, o servidor confere a sala para cada
# pessoa. Assim, sala nova ou troca de plano valem na hora, sem reconectar.
GRUPO_DA_COMUNIDADE = "comunidade"


def salas_de(pessoa: Aluno) -> list[Sala]:
    """As salas que o plano da pessoa inclui. São poucas, criadas à mão no painel."""
    return [sala for sala in Sala.objects.order_by("pk") if pessoa.pode_acessar(sala)]


def resumo(sala: Sala) -> dict:
    """Uma linha da lista de salas, com o começo da última mensagem."""
    ultima = sala.mensagens.select_related("aluno").order_by("-pk").first()
    return {
        "id": sala.pk,
        "nome": sala.nome,
        "previa": f"{ultima.aluno.nome_curto}: {ultima.texto[:TAMANHO_DA_PREVIA]}"
        if ultima
        else "",
        "ultima_mensagem": ultima and ultima.criada_em,
    }


def avisos_fixados(salas: list[Sala]) -> QuerySet[Mensagem]:
    """Os mais novos primeiro, para o topo da sala e para a tela Início."""
    fixadas = Mensagem.objects.filter(sala__in=salas, fixada=True)
    return fixadas.select_related("aluno", "sala").order_by("-pk")[:MAXIMO_DE_FIXADAS]


def pagina_de_mensagens(sala: Sala, antes_de: int | None = None) -> dict:
    """As mais recentes (ou as anteriores a `antes_de`), da mais antiga para a mais nova."""
    mensagens = sala.mensagens.select_related("aluno").order_by("-pk")
    if antes_de is not None:
        mensagens = mensagens.filter(pk__lt=antes_de)
    # Pede uma a mais só para saber se existe outra página.
    encontradas = list(mensagens[: MENSAGENS_POR_PAGINA + 1])
    return {
        "sala": sala.nome,
        "fixadas": list(avisos_fixados([sala])),
        "mensagens": encontradas[:MENSAGENS_POR_PAGINA][::-1],
        "tem_mais": len(encontradas) > MENSAGENS_POR_PAGINA,
    }


@transaction.atomic
def enviar_mensagem(sala: Sala, autor: Aluno, texto: str) -> Mensagem:
    mensagem = Mensagem.objects.create(sala=sala, aluno=autor, texto=texto)
    avisar_a_turma(mensagem)
    return mensagem


def avisar_a_turma(mensagem: Mensagem) -> None:
    saida = MensagemDaSala.from_orm(mensagem).model_dump(mode="json")
    avisar_ao_confirmar(
        [GRUPO_DA_COMUNIDADE],
        {
            "type": "avisar.sala",  # vira o método avisar_sala do ChatAoVivo
            "aviso": {"tipo": "mensagem_sala", "sala_id": mensagem.sala_id, "mensagem": saida},
        },
    )
