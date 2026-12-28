"""Mapa das rotas do aluno logado: quais existem e quem é a "mãe" de cada uma.

A mãe é a tela para onde o botão "voltar" leva. O mesmo exercício tem duas
rotas de propósito: aberto pela biblioteca, volta para a biblioteca; aberto
pela ficha, volta para a ficha.
"""

import re

# rota -> rota mãe (None = tela principal, com o menu embaixo)
MAES = {
    "/inicio": None,
    "/planos": "/inicio",
    "/mentorias": "/inicio",
    "/conta": "/inicio",
    "/biblioteca": None,
    "/biblioteca/{exercicio_id}": "/biblioteca",
    "/treinos": None,
    "/treinos/{treino_id}": "/treinos",
    "/treinos/{treino_id}/exercicio/{exercicio_id}": "/treinos/{treino_id}",
    "/mentoria": None,
    "/mentoria/checkin": "/mentoria",
    "/comunidade": None,
    "/comunidade/{sala_id}": "/comunidade",
    "/conversas": None,
    "/conversas/{conversa_id}": "/conversas",
    "/conversas/{conversa_id}/checkins": "/conversas/{conversa_id}",
}

# Só organiza as telas. Quem protege os dados é o backend.
SO_DO_ALUNO = {"/inicio", "/planos", "/conta", "/mentorias", "/mentoria", "/mentoria/checkin"}
SO_DA_INSTRUTORA = {
    "/conversas",
    "/conversas/{conversa_id}",
    "/conversas/{conversa_id}/checkins",
}


def inicial(instrutora: bool) -> str:
    return "/conversas" if instrutora else "/inicio"


def _padrao(modelo: str) -> re.Pattern:
    """'/treinos/{treino_id}' -> expressão que aceita '/treinos/5' e guarda o 5."""
    return re.compile(re.sub(r"\{(\w+)\}", r"(?P<\1>[0-9]+)", modelo))


PADROES = {modelo: _padrao(modelo) for modelo in MAES}


def encontrar(rota: str) -> tuple[str, dict[str, int]] | None:
    """'/treinos/5' -> ('/treinos/{treino_id}', {'treino_id': 5}). None se não existir."""
    for modelo, padrao in PADROES.items():
        achou = padrao.fullmatch(rota)
        if achou:
            return modelo, {nome: int(valor) for nome, valor in achou.groupdict().items()}
    return None


def cadeia(rota: str) -> list[str]:
    """Da tela principal até a rota: '/treinos/5' -> ['/treinos', '/treinos/5']."""
    achada = encontrar(rota)
    if achada is None:
        return []
    modelo, parametros = achada
    mae = MAES[modelo]
    anteriores = cadeia(mae.format(**parametros)) if mae else []
    return [*anteriores, rota]


def telas_para(rota: str, instrutora: bool) -> list[str]:
    """A cadeia da rota, ou a tela inicial se ela não existir para este perfil."""
    achada = encontrar(rota)
    proibidas = SO_DO_ALUNO if instrutora else SO_DA_INSTRUTORA
    if achada is None or achada[0] in proibidas:
        return [inicial(instrutora)]
    return cadeia(rota)
