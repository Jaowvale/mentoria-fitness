"""Nome, cores e textos fixos do app.

PROVISÓRIO: nome, logo e cores ainda serão definidos com a instrutora.
Quando ela decidir, só este arquivo muda.
"""

import flet as ft

NOME_DO_APP = "Mentoria Fitness"
COR_PRINCIPAL = "#2E7D32"  # verde: só uma cor-base; o Flet gera a paleta a partir dela
COR_ERRO = ft.Colors.RED_700
LARGURA_MAXIMA = 480  # no computador, as telas não esticam demais

# PROVISÓRIO: espelha a regra de cobranca/acesso.py no backend.
# Quando a instrutora mandar a lista do que entra em cada plano, atualizar os dois.
BENEFICIOS_POR_NIVEL = {
    "basico": ["Biblioteca de vídeos de postura", "Treinos", "Comunidade do plano"],
    "premium": [
        "Tudo do Básico",
        "Chat privado com a instrutora",
        "Mentorias ao vivo",
    ],
}


def aplicar(page: ft.Page) -> None:
    page.title = NOME_DO_APP
    page.theme = ft.Theme(color_scheme_seed=COR_PRINCIPAL, use_material3=True)
    page.theme_mode = ft.ThemeMode.LIGHT
