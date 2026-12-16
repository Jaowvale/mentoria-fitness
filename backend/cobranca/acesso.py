"""Regra de acesso: o ÚNICO lugar que decide o que cada aluno pode usar.

Telas, chat, salas e links de vídeo chamam `aluno.pode_acessar(recurso)`,
que chega aqui. Se a regra mudar (novo plano, novo prazo de tolerância),
muda só neste arquivo.

Como a decisão é tomada:
1. A instrutora (is_staff) acessa tudo.
2. Sem assinatura ativa (ou vencida dentro da tolerância), não acessa nada.
3. Com assinatura, compara o nível do plano com o nível que o recurso exige.
"""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from cobranca.models import Assinatura, Nivel, Pagamento


class Recurso(models.TextChoices):
    """Partes do app que dependem do plano."""

    BIBLIOTECA = "biblioteca", "Biblioteca de vídeos"
    TREINOS = "treinos", "Meus treinos"
    COMUNIDADE = "comunidade", "Comunidade (salas)"
    CHAT_PRIVADO = "chat_privado", "Chat com a instrutora"
    MENTORIAS_AO_VIVO = "mentorias_ao_vivo", "Mentorias ao vivo"


# PROVISÓRIO: a lista do que entra em cada plano ainda vai chegar da instrutora.
# Para mudar o que cada plano libera, edite só este dicionário.
NIVEL_EXIGIDO = {
    Recurso.BIBLIOTECA: Nivel.BASICO,
    Recurso.TREINOS: Nivel.BASICO,
    Recurso.COMUNIDADE: Nivel.BASICO,
    Recurso.CHAT_PRIVADO: Nivel.PREMIUM,
    Recurso.MENTORIAS_AO_VIVO: Nivel.PREMIUM,
}

# Ordem dos níveis: quem tem Premium também tem tudo do Básico.
ORDEM_DOS_NIVEIS = {Nivel.BASICO: 1, Nivel.PREMIUM: 2}

STATUS_COM_ACESSO_POSSIVEL = [Assinatura.Status.ATIVA, Assinatura.Status.VENCIDA]


def _nivel_exigido(recurso) -> str:
    """Um Recurso usa a tabela acima; uma Sala diz o próprio nível mínimo."""
    if isinstance(recurso, Recurso):
        return NIVEL_EXIGIDO[recurso]
    return recurso.nivel_minimo


def _dentro_da_tolerancia(assinatura: Assinatura) -> bool:
    """Vencida conta como paga até DIAS_TOLERANCIA_ATRASO dias depois do
    vencimento mais antigo que ainda não foi pago."""
    atrasado_mais_antigo = (
        assinatura.pagamentos.filter(status=Pagamento.Status.VENCIDO).order_by("data").first()
    )
    vencimento = (
        atrasado_mais_antigo.data if atrasado_mais_antigo else assinatura.proximo_vencimento
    )
    if vencimento is None:
        return False
    limite = vencimento + timedelta(days=settings.DIAS_TOLERANCIA_ATRASO)
    return timezone.localdate() <= limite


def assinatura_que_libera(aluno) -> Assinatura | None:
    """A assinatura que hoje dá acesso ao aluno, ou None."""
    assinatura = (
        aluno.assinaturas.filter(status__in=STATUS_COM_ACESSO_POSSIVEL)
        .select_related("plano")
        .order_by("-criada_em")
        .first()
    )
    if assinatura is None:
        return None
    if assinatura.status == Assinatura.Status.VENCIDA and not _dentro_da_tolerancia(assinatura):
        return None
    return assinatura


def pode_acessar(aluno, recurso) -> bool:
    if aluno.is_staff:
        return True
    assinatura = assinatura_que_libera(aluno)
    if assinatura is None:
        return False
    nivel_do_aluno = ORDEM_DOS_NIVEIS[assinatura.plano.nivel]
    return nivel_do_aluno >= ORDEM_DOS_NIVEIS[_nivel_exigido(recurso)]
