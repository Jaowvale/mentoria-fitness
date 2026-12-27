"""Transforma dados da API em textos para a tela (preço, data, status)."""

from datetime import date, datetime, timedelta
from decimal import Decimal

STATUS_PARA_O_ALUNO = {
    "pendente": "Aguardando pagamento",
    "ativa": "Ativa",
    "vencida": "Pagamento atrasado",
    "cancelada": "Cancelada",
}

DIAS_DA_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def preco(valor: str) -> str:
    """'1200.00' -> 'R$ 1.200,00'. Decimal evita erros de arredondamento com dinheiro."""
    numero = Decimal(valor).quantize(Decimal("0.01"))
    # Formata no padrão americano (1,200.00) e troca os separadores.
    texto = f"{numero:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


def data_curta(valor: str | None) -> str:
    """'2027-01-15' -> '15/01/2027'."""
    if not valor:
        return "—"
    return date.fromisoformat(valor).strftime("%d/%m/%Y")


def status_da_assinatura(status: str) -> str:
    return STATUS_PARA_O_ALUNO.get(status, status)


def duracao(segundos: int) -> str:
    """95 -> '1:35'."""
    minutos, resto = divmod(segundos, 60)
    return f"{minutos}:{resto:02d}"


def descanso(segundos: int) -> str:
    """90 -> '1 min 30 s de descanso'."""
    if not segundos:
        return "sem descanso"
    minutos, resto = divmod(segundos, 60)
    partes = [f"{minutos} min"] if minutos else []
    if resto:
        partes.append(f"{resto} s")
    return f"{' '.join(partes)} de descanso"


def series(quantidade: int, repeticoes: str) -> str:
    """(4, '10') -> '4 x 10'."""
    return f"{quantidade} x {repeticoes}"


def total_de_exercicios(total: int) -> str:
    if not total:
        return "sem exercícios"
    return "1 exercício" if total == 1 else f"{total} exercícios"


def hora(quando: str) -> str:
    """'2026-12-27T08:05:59-03:00' -> '08:05'. O backend já manda no horário do Brasil."""
    return f"{datetime.fromisoformat(quando):%H:%M}"


def dia(quando: str, hoje: date | None = None) -> str:
    """'Hoje', 'Ontem' ou '20/12/2026'."""
    momento = datetime.fromisoformat(quando)
    hoje = hoje or datetime.now(momento.tzinfo).date()  # "hoje" no mesmo fuso da mensagem
    if momento.date() == hoje:
        return "Hoje"
    if momento.date() == hoje - timedelta(days=1):
        return "Ontem"
    return f"{momento:%d/%m/%Y}"


def quando(inicio: str, hoje: date | None = None) -> str:
    """Um horário que ainda vai chegar: 'Hoje às 19:00' ou 'Quinta, 31/12 às 19:00'."""
    momento = datetime.fromisoformat(inicio)
    hoje = hoje or datetime.now(momento.tzinfo).date()
    perto = {hoje: "Hoje", hoje + timedelta(days=1): "Amanhã"}
    por_extenso = f"{DIAS_DA_SEMANA[momento.weekday()]}, {momento:%d/%m}"
    return f"{perto.get(momento.date(), por_extenso)} às {momento:%H:%M}"


def dia_ou_hora(quando: str) -> str:
    """Para listas: '08:05' se foi hoje, senão o dia."""
    nome = dia(quando)
    return hora(quando) if nome == "Hoje" else nome


def mensagens_novas(total: int) -> str:
    if not total:
        return "Nenhuma mensagem nova."
    palavras = "mensagem nova" if total == 1 else "mensagens novas"
    return f"Você tem {total} {palavras} da instrutora."


def semana(segunda: str) -> str:
    """'2026-12-28' -> '28/12 a 03/01'."""
    inicio = date.fromisoformat(segunda)
    return f"{inicio:%d/%m} a {inicio + timedelta(days=6):%d/%m}"
